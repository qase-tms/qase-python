# ReviewCommentListResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **bool** |  | [optional] 
**result** | [**ReviewCommentListResponseAllOfResult**](ReviewCommentListResponseAllOfResult.md) |  | [optional] 

## Example

```python
from qase.api_client_v1.models.review_comment_list_response import ReviewCommentListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ReviewCommentListResponse from a JSON string
review_comment_list_response_instance = ReviewCommentListResponse.from_json(json)
# print the JSON string representation of the object
print(ReviewCommentListResponse.to_json())

# convert the object into a dict
review_comment_list_response_dict = review_comment_list_response_instance.to_dict()
# create an instance of ReviewCommentListResponse from a dict
review_comment_list_response_from_dict = ReviewCommentListResponse.from_dict(review_comment_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


